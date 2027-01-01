from std.math import exp, tanh
from std.os.path import exists
from std.python import Python
from std.python._cpython import PyGILState_STATE
from std.sys import simd_width_of
from mmm_audio.ML.SafeTensors import SafeTensors
from mmm_audio.constants import *
from mmm_audio.Oscillators import Phasor

@fieldwise_init
struct Activation(Equatable, ImplicitlyCopyable):
    """The activation that follows a `DenseLayer`.

    | Activation         | Weight file name |
    | ------------------ | ---------------- |
    | Activation.none    | "none"           |
    | Activation.relu    | "relu"           |
    | Activation.sigmoid | "sigmoid"        |
    | Activation.tanh    | "tanh"           |
    """
    var value: Int

    comptime none = Activation(0)
    comptime relu = Activation(1)
    comptime sigmoid = Activation(2)
    comptime tanh = Activation(3)

    @doc_hidden
    def __eq__(self, other: Self) -> Bool:
        return self.value == other.value

    @doc_hidden
    def __ne__(self, other: Self) -> Bool:
        return not (self == other)

comptime MLPWeight = Float32
"""Storage and arithmetic type inside the network.

Torch trains in float32, so float32 loses nothing against the source weights, and it
doubles the lanes per SIMD register, which roughly halves the cost of `forward`.
"""

struct DenseLayer(Copyable, Movable):
    """One `nn.Linear` plus the activation that follows it.

    The weight is kept in torch's row-major `[out_size, in_size]` layout, so each
    output is one contiguous dot product over the input.
    """

    comptime width = simd_width_of[DType.float32]() * 4
    """Lanes per accumulator. Several registers' worth, so the compiler can overlap FMAs."""

    comptime rows = 4
    """Output rows computed together, so each input load feeds `rows` FMAs."""

    var in_size: Int
    var out_size: Int
    var activation: Activation
    var weight: List[MLPWeight]
    var bias: List[MLPWeight]

    def __init__(out self, in_size: Int, out_size: Int, activation: Activation):
        """Make a zeroed layer.

        Args:
            in_size: Number of inputs.
            out_size: Number of outputs.
            activation: The activation applied to the layer's output.
        """
        self.in_size = in_size
        self.out_size = out_size
        self.activation = activation
        self.weight = List[MLPWeight](length=in_size * out_size, fill=0.0)
        self.bias = List[MLPWeight](length=out_size, fill=0.0)

    @always_inline
    def forward(self, mut scratch: List[MLPWeight], in_offset: Int, out_offset: Int):
        """Compute `activation(weight @ input + bias)` inside a scratch buffer.

        Args:
            scratch: Holds the input and receives the output.
            in_offset: Where the `in_size` inputs start in `scratch`.
            out_offset: Where to write the `out_size` outputs. Must not overlap the input.
        """
        comptime W = Self.width
        comptime R = Self.rows
        var w = self.weight.unsafe_ptr()
        var b = self.bias.unsafe_ptr()
        var buf = scratch.unsafe_ptr()
        var n = self.in_size
        var n_vec = n - n % W

        # Weight @ input + bias, `R` rows at a time
        var j = 0
        while j + R <= self.out_size:
            var acc = Array[SIMD[DType.float32, W], R](fill=0.0)
            for i in range(0, n_vec, W):
                var x = buf.unsafe_load[width=W](in_offset + i)
                comptime for r in range(R):
                    acc[r] += w.unsafe_load[width=W]((j + r) * n + i) * x
            comptime for r in range(R):
                var sum = acc[r].reduce_add() + b[unsafe_offset=j + r]
                for i in range(n_vec, n):
                    sum += w[unsafe_offset=(j + r) * n + i] * buf[unsafe_offset=in_offset + i]
                buf[unsafe_offset=out_offset + j + r] = sum
            j += R

        # The leftover rows, one at a time
        while j < self.out_size:
            var acc = SIMD[DType.float32, W](0.0)
            for i in range(0, n_vec, W):
                acc += w.unsafe_load[width=W](j * n + i) * buf.unsafe_load[width=W](in_offset + i)
            var sum = acc.reduce_add() + b[unsafe_offset=j]
            for i in range(n_vec, n):
                sum += w[unsafe_offset=j * n + i] * buf[unsafe_offset=in_offset + i]
            buf[unsafe_offset=out_offset + j] = sum
            j += 1

        # The activation, vectorized over the whole output
        if self.activation == Activation.none:
            return
        var i = 0
        while i + W <= self.out_size:
            var v = buf.unsafe_load[width=W](out_offset + i)
            buf.unsafe_store(out_offset + i, _activate(v, self.activation))
            i += W
        while i < self.out_size:
            buf[unsafe_offset=out_offset + i] = _activate[1](buf[unsafe_offset=out_offset + i], self.activation)
            i += 1

@doc_hidden
@always_inline
def _activate[w: Int](v: SIMD[DType.float32, w], activation: Activation) -> SIMD[DType.float32, w]:
    """Apply an `Activation` lane by lane.

    Parameters:
        w: Number of lanes.

    Args:
        v: The pre-activation values.
        activation: The activation to apply.

    Returns:
        The activated values.
    """
    if activation == Activation.relu:
        return max(v, 0.0)
    elif activation == Activation.sigmoid:
        return 1.0 / (1.0 + exp(-v))
    elif activation == Activation.tanh:
        return tanh(v)
    return v

@doc_hidden
def _activation_from_name(name: String) raises -> Activation:
    """Map an activation name from the weight file to its `Activation`.

    Args:
        name: One of "none", "relu", "sigmoid", "tanh".

    Returns:
        The matching `Activation`.
    """
    if name == "none":
        return Activation.none
    elif name == "relu":
        return Activation.relu
    elif name == "sigmoid":
        return Activation.sigmoid
    elif name == "tanh":
        return Activation.tanh
    raise Error("unknown activation: " + name)

struct MLP[input_size: Int, output_size: Int](Copyable, Movable):
    """A multi-layer perceptron in pure Mojo which loads its weights from a torch trained safetensors file.

    Runs a network trained by `train_new_mlp` in `mmm_python/ML/MLP_Python.py`, which saves
    the safetensors weight file this loads (read with `SafeTensors`). Older TorchScript `.pt`
    and JSON trainings must be converted to safetensors first with:
    ```
        from mmm_python.ML.MLP_Python import export_mlp_weights
        export_mlp_weights("old_training.pt", "new_training.safetensors")
    ```

    Supports any stack of `nn.Linear` layers, each optionally followed by ReLU,
    Sigmoid or Tanh -- everything `MLP_Python.MLP` can build. Hidden layer sizes come
    from the file; only the input and output sizes are compile-time, so a file with
    the wrong shape is rejected at load time.

    At each inference step, call `forward(input, output)`: it reads `input` and writes `output`. 

    Parameters:
        input_size: Size of the input vector.
        output_size: Size of the output vector.
    """

    var layers: List[DenseLayer]
    # Two halves of `half_size` each; layers ping-pong between them
    var scratch: List[MLPWeight]
    var half_size: Int
    var loaded: Bool

    def __init__(out self):
        """Make an empty network. `forward` leaves its output untouched until `load` succeeds."""
        self.layers = List[DenseLayer]()
        self.scratch = List[MLPWeight]()
        self.half_size = 0
        self.loaded = False

    def __init__(out self, file_name: String):
        """Make a network and load its weights, printing an error if the load fails.

        Args:
            file_name: Path to a file written by `mmm_python/ML/MLP_Python.py`.
        """
        self = Self()
        try:
            self.load(file_name)
        except e:
            print("Error loading MLP weights:", e)

    def load(mut self, file_name: String) raises:
        """Replace the network with the one stored in `file_name`. It is looking for a safetensors file written by `mmm_python/ML/MLP_Python.py`. TorchScript `.pt` and JSON files are not supported; convert them with `export_mlp_weights` first.

        The current network is kept if the file is missing, malformed, or the wrong shape.

        Args:
            file_name: Path to a file written by `mmm_python/ML/MLP_Python.py`.

        Raises:
            Error: If the file is missing, malformed, or the wrong shape.
        """
        var path = String(file_name)
        if path.endswith(".pt") or path.endswith(".json"):
            raise Error("MLP trainings are now safetensors files. Convert " + path + " with `export_mlp_weights` in mmm_python/ML/MLP_Python.py.")
        var st = SafeTensors(path)

        if not st.has_metadata("format") or st.metadata("format") != "mmm_mlp":
            raise Error("not an MLP weight file: " + path)
        var version = st.metadata("version")
        if version != "3":
            raise Error("unsupported MLP weight file version " + version)

        var activations = st.metadata("activations").split(",")
        var num_layers = Int(st.metadata("num_layers"))
        if len(activations) != num_layers:
            raise Error("MLP weight file has " + String(num_layers) + " layers but " + String(len(activations)) + " activations")

        var layers = List[DenseLayer](capacity=num_layers)
        var widest = Self.input_size
        var expected_in = Self.input_size
        for l in range(num_layers):
            var prefix = "layers." + String(l) + "."
            var shape = st.shape(prefix + "weight")
            if len(shape) != 2:
                raise Error("layer " + String(l) + " weight is not 2 dimensional")
            var out_size = shape[0]
            var in_size = shape[1]
            if in_size != expected_in:
                raise Error(
                    "layer " + String(l) + " expects " + String(in_size)
                    + " inputs but receives " + String(expected_in)
                )

            var layer = DenseLayer(in_size, out_size, _activation_from_name(String(activations[l])))
            layer.weight = st.get[DType.float32](prefix + "weight")
            layer.bias = st.get[DType.float32](prefix + "bias")
            if len(layer.bias) != out_size:
                raise Error("layer " + String(l) + " bias has the wrong size")
            layers.append(layer^)

            expected_in = out_size
            widest = max(widest, out_size)

        if expected_in != Self.output_size:
            raise Error(
                "network outputs " + String(expected_in) + " values but MLP expects "
                + String(Self.output_size)
            )

        self.layers = layers^
        self.scratch = List[MLPWeight](length=2 * widest, fill=0.0)
        self.half_size = widest
        self.loaded = True

    @always_inline
    def forward(mut self, input: Array[Float64, Self.input_size], mut output: Array[Float64, Self.output_size]):
        """Run `input` through the network into `output`.

        Does nothing if no network is loaded.

        Args:
            input: The input vector.
            output: Where the network's output is written.
        """
        if not self.loaded:
            return

        var src = 0
        var dst = self.half_size
        comptime for i in range(Self.input_size):
            self.scratch[i] = MLPWeight(input[i])

        for l in range(len(self.layers)):
            self.layers[l].forward(self.scratch, src, dst)
            var tmp = src
            src = dst
            dst = tmp

        comptime for i in range(Self.output_size):
            output[i] = Float64(self.scratch[src + i])

    def num_layers(self) -> Int:
        """Number of Linear layers in the loaded network.

        Returns:
            The layer count, or 0 before a successful `load`.
        """
        return len(self.layers)


struct MLP_Interface[input_size: Int, output_size: Int](Copyable, Movable):
    """One or more multi-layer perceptrons, trained in PyTorch by `mmm_python/ML/MLP_Python.py`, that run in pure Mojo. This is a convenience class around a list of `MLP`s that all share the same input and output sizes. It stores the input and output Arrays, allows the user to choose which model is inferred (`current_model`), allows the user to toggle on and off inference, allows the user to load new trainings, and allows the user to send `fake` model outputs from python (necessary when training certain networks).

    Call `next()` to infer the `current_model`, or `next_interp(interp)` to infer `current_model` and the model after it and crossfade between their outputs.

    The weights come from the safetensors files trained by `MLP_Python.train_new_mlp`.

    Older TorchScript `.pt` and JSON trainings need to be converted to a `.safetensors` file before they can be used. You can convert them with:

        from mmm_python.ML.MLP_Python import export_mlp_weights
        export_mlp_weights(old_file_path, safetensors_file_path)

    Messages:

    - `toggle_inference` (bool): run the network, or hold still for training
    - `current_model` (int): which of the loaded models is inferred (clamped to the number of models)
    - `fake_model_output` (floats): with inference off, write these to `model_output`
    - `load_mlp_training` (string): load a new training into the current model (`.safetensors` files only)

    Parameters:
      input_size: The size of the input vector.
      output_size: The size of the output vector.
    """
    var world: World
    var mlps: List[MLP[Self.input_size, Self.output_size]]
    var current_model: Int
    var model_input: Array[Float64, Self.input_size]
    var model_output: Array[Float64, Self.output_size]
    var interp_output: Array[Float64, Self.output_size]
    var fake_model_output: List[Float64]
    var inference_trig: Phasor[1]
    var inference_gate: Bool
    var trig_rate: Float64
    var messenger: Messenger
    var file_name: String

    def __init__(out self, world: World, file_name: String, namespace: Optional[String] = None, trig_rate: Float64 = 25.0):
        """Initialize an MLP_Interface holding a single MLP.

        Args:
          world: Pointer to the MMMWorld.
          file_name: The path to the safetensors weight file.
          namespace: Optional namespace for the Messenger.
          trig_rate: The rate in Hz at which to trigger inference.
        """
        self = Self(world, [file_name], namespace, trig_rate)

    def __init__(out self, world: World, file_names: List[String], namespace: Optional[String] = None, trig_rate: Float64 = 25.0):
        """Initialize an MLP_Interface holding one MLP per file. All files must have the interface's input and output sizes. Model 0 is the initial `current_model`.

        Args:
          world: Pointer to the MMMWorld.
          file_names: The paths to the safetensors weight files, one per model.
          namespace: Optional namespace for the Messenger.
          trig_rate: The rate in Hz at which to trigger inference.
        """
        self.world = world
        self.mlps = List[MLP[Self.input_size, Self.output_size]](capacity=max(len(file_names), 1))
        self.current_model = 0
        self.model_input = Array[Float64, Self.input_size](fill=0.0)
        self.model_output = Array[Float64, Self.output_size](fill=0.0)
        self.interp_output = Array[Float64, Self.output_size](fill=0.0)
        self.fake_model_output = [0.0 for _ in range(Self.output_size)]
        self.inference_trig = Phasor[1](world)
        self.inference_gate = True
        self.trig_rate = trig_rate
        self.messenger = Messenger(world, namespace)
        self.file_name = String()

        if len(file_names) == 0:
            print("MLP_Interface: no model files given. Turning off inference.")
            self.mlps.append(MLP[Self.input_size, Self.output_size]())
            self.inference_gate = False
            return

        for i in range(len(file_names)):
            self.mlps.append(MLP[Self.input_size, Self.output_size]())
            self.reload_model(file_names[i], i)

    def num_models(self) -> Int:
        """Number of MLPs held by the interface.

        Returns:
            The model count.
        """
        return len(self.mlps)

    def set_current_model(mut self, index: Int):
        """Choose which model is inferred. The index is clamped to the available models.

        Args:
          index: The model to infer.
        """
        self.current_model = max(0, min(index, len(self.mlps) - 1))

    def reload_model(mut self, var file_name: String):
        """Reload the current model from a specified file.

        Args:
          file_name: The path to the model file (`.safetensors` only).
        """
        self.reload_model(file_name, self.current_model)

    def reload_model(mut self, var file_name: String, model_index: Int):
        """Reload the MLP at `model_index` from a specified file.

        If the load fails and `model_index` is the current model, inference is turned off.

        Args:
          file_name: The path to the model file (`.safetensors` only).
          model_index: Which model to load into.
        """
        if model_index < 0 or model_index >= len(self.mlps):
            print("MLP_Interface: model index", model_index, "out of range for", len(self.mlps), "models")
            return
        try:
            self.mlps[model_index].load(file_name)
            print("MLP model", model_index, "loaded successfully")
        except e:
            print("Error reloading MLP model", model_index, ":", e)
            if model_index == self.current_model:
                print("Turning off inference.")
                self.inference_gate = False

    @always_inline
    def _update_msgs(mut self):
        """Handle the interface's messages and, with inference off, the fake model output."""
        self.messenger.update("toggle_inference", self.inference_gate)

        if self.messenger.notify_update("current_model", self.current_model):
            self.set_current_model(self.current_model)

        if self.messenger.notify_update("load_mlp_training", self.file_name):
            print("loading model", self.current_model, "from file: ", self.file_name)
            self.reload_model(self.file_name)

        if not self.inference_gate:
            if self.messenger.notify_update("fake_model_output", self.fake_model_output):
                comptime for i in range(Self.output_size):
                    if i < len(self.fake_model_output):
                        self.model_output[i] = self.fake_model_output[i]

    @always_inline
    def _infer_trig[every_next: Bool](mut self) -> Bool:
        """Whether inference should run on this call."""
        if not self.inference_gate:
            return False
        comptime if every_next:
            return True
        else:
            return self.inference_trig.next_bool(self.trig_rate)

    @always_inline
    def next[every_next: Bool = False](mut self):
        """MLP_Interface next function to be called every sample in the audio thread. The model input is taken from `model_input`, and the output of the `current_model` is written to `model_output`.

        Parameters:
            every_next: If True, the MLP will perform inference on every `next()` call. If False (default), the MLP will perform inference at the rate specified by `trig_rate`. In both cases, this is only if `inference_gate` is True.
        """
        self._update_msgs()

        if self._infer_trig[every_next]():
            self.mlps[self.current_model].forward(self.model_input, self.model_output)

    @always_inline
    def next_interp[every_next: Bool = False](mut self, interp: Float64):
        """Like `next`, but runs both `current_model` and the model after it, and writes their linear interpolation to `model_output`.

        If `current_model` is the last model, only it is used.

        Parameters:
            every_next: If True, inference runs on every call. If False (default), it runs at `trig_rate`.

        Args:
            interp: 0.0 gives `current_model`'s output, 1.0 gives the next model's output.
        """
        self._update_msgs()

        if self._infer_trig[every_next]():
            self.mlps[self.current_model].forward(self.model_input, self.model_output)
            var next_model = self.current_model + 1
            if next_model < len(self.mlps):
                self.mlps[next_model].forward(self.model_input, self.interp_output)
                comptime for i in range(Self.output_size):
                    self.model_output[i] += (self.interp_output[i] - self.model_output[i]) * interp
